# k3s loads a profile of its own unless there is one with this name.
profile cri-containerd.apparmor.d flags=(attach_disconnected, mediate_deleted) {
	include <gneis-container>
}
