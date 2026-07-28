// OrganChain.sol
pragma solidity ^0.8.0;

contract OrganChain {
    struct OrganRequest {
        string patient;
        string organ;
        string urgency;
        string bloodGroup;
        string status;
    }

    OrganRequest[] public requests;

    function addRequest(string memory _patient, string memory _organ, string memory _urgency, string memory _bloodGroup) public {
        requests.push(OrganRequest(_patient, _organ, _urgency, _bloodGroup, "Pending"));
    }

    function getRequest(uint _index) public view returns (string memory, string memory, string memory, string memory, string memory) {
        OrganRequest memory r = requests[_index];
        return (r.patient, r.organ, r.urgency, r.bloodGroup, r.status);
    }

    function getTotalRequests() public view returns (uint) {
        return requests.length;
    }
}
